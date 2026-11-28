! Independent M11 observations: print values only after successful input.
program complex_input
  use iso_fortran_env, only: int8, int32, int64
  implicit none
  character(32) :: engine, source, layout, decimal, blank, pad, rounding, post
  character(256) :: format, path, arg
  integer :: k, count, record_length, record_count
  call get_command_argument(1,engine)
  if (trim(engine)=='measure') then
    call measure()
    stop
  endif
  call get_command_argument(2,arg); read(arg,*) k
  call get_command_argument(3,source)
  call get_command_argument(4,layout)
  call get_command_argument(5,arg); read(arg,*) count
  call get_command_argument(6,format)
  call get_command_argument(7,decimal)
  call get_command_argument(8,blank)
  call get_command_argument(9,pad)
  call get_command_argument(10,rounding)
  call get_command_argument(11,post)
  call get_command_argument(12,path)
  call get_command_argument(13,arg); read(arg,*) record_length
  call get_command_argument(14,arg); read(arg,*) record_count
  if (count<0.or.count>16) error stop 'bad probe count'
  if (k==4) then
    call run4()
  else if (k==8) then
    call run8()
  else
    error stop 'unsupported probe kind'
  endif
contains
  subroutine measure()
    complex :: default_value
    complex(4) :: z4
    complex(8) :: z8
    complex(10) :: z10
    complex(16) :: z16
    integer(int8) :: b4(8),b8(16)
    z4=cmplx(1.25_4,-2.5_4,4)
    z8=cmplx(1.25_8,-2.5_8,8)
    b4=transfer(z4,b4); b8=transfer(z8,b8)
    print '(A,1X,I0)', 'default_complex',kind(default_value)
    print '(A,1X,I0)', 'storage_4',storage_size(z4)
    print '(A,1X,I0)', 'storage_8',storage_size(z8)
    print '(A,1X,I0)', 'storage_10',storage_size(z10)
    print '(A,1X,I0)', 'storage_16',storage_size(z16)
    print '(A,1X,I0)', 'component_4',kind(real(z4))
    print '(A,1X,I0)', 'component_8',kind(real(z8))
    print '(A,1X,I0)', 'component_10',kind(real(z10))
    print '(A,1X,I0)', 'component_16',kind(real(z16))
    print '(A,1X,I0)', 'component_storage_4',storage_size(real(z4))
    print '(A,1X,I0)', 'component_storage_8',storage_size(real(z8))
    print '(A,1X,I0)', 'component_storage_10',storage_size(real(z10))
    print '(A,1X,I0)', 'component_storage_16',storage_size(real(z16))
    print '(A,1X,8(Z2.2))', 'bytes_4',b4
    print '(A,1X,16(Z2.2))', 'bytes_8',b8
  end subroutine
  function condition(io) result(text)
    integer,intent(in) :: io
    character(5) :: text
    if (io==0) then
      text='OK'
    else if (io==-1) then
      text='EOF'
    else
      text='ERROR'
    endif
  end function
  function hex(text) result(encoded)
    character(*),intent(in) :: text
    character(2*len(text)) :: encoded
    integer :: i
    do i=1,len(text)
      write(encoded(2*i-1:2*i),'(Z2.2)') iachar(text(i:i))
    enddo
  end function
  subroutine run4()
    complex(4) :: z(16)
    integer(int32) :: bits(2)
    integer :: iv,n,i,io,tail,bytes
    real(8) :: rv
    character(6) :: cv,following
    character(512) :: message
    character(:),allocatable :: raw,records(:)
    z=cmplx(99.0_4,-99.0_4,4)
    iv=9; n=2; rv=98.0_8; cv='INIT  '
    if (trim(engine)=='write') then
      open(11,file=trim(path),status='old',action='read')
      do i=1,count
        read(11,'(Z8)') bits(1)
        read(11,'(Z8)') bits(2)
        z(i)=transfer(bits,z(i))
      enddo
      close(11)
      open(10,file=trim(path)//'.bin',status='replace',form='unformatted')
      if (trim(layout)=='mixed') then
        write(10) iv,z(1),rv,cv,z(2)
      else if (trim(layout)=='dependent') then
        write(10) n,(z(i),i=1,n)
      else
        write(10) (z(i),i=1,count)
      endif
      write(10) 4242
      close(10)
      print '(A,1X,I0)', 'written',count
      return
    endif
    if (trim(source)=='external') then
      if (trim(engine)=='binary') then
        open(10,file=trim(path),status='old',form='unformatted',action='read')
      else
        open(10,file=trim(path),status='old',action='read', &
             decimal=trim(decimal),blank=trim(blank),pad=trim(pad),round=trim(rounding))
      endif
    else
      inquire(file=trim(path),size=bytes)
      allocate(character(bytes)::raw)
      open(11,file=trim(path),status='old',access='stream',form='unformatted')
      if (bytes>0) read(11) raw
      close(11)
      allocate(character(record_length)::records(record_count))
      open(11,file=trim(path),status='old',access='stream',form='unformatted')
      if (bytes>0) read(11) records
      close(11)
      if (trim(source)=='array') then
        open(11,file='prepared-records.bin',status='replace',access='stream',form='unformatted')
        write(11) records
        close(11)
      endif
    endif
    message=''
    if (trim(source)=='external') then
      if (trim(engine)=='list') then
        if (trim(layout)=='array') then
          read(10,*,iostat=io,iomsg=message) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(10,*,iostat=io,iomsg=message) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(10,*,iostat=io,iomsg=message) n,(z(i),i=1,max(0,n))
        endif
      else if (trim(engine)=='formatted') then
        if (trim(layout)=='array') then
          read(10,fmt=trim(format),iostat=io,iomsg=message) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(10,fmt=trim(format),iostat=io,iomsg=message) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(10,fmt=trim(format),iostat=io,iomsg=message) n,(z(i),i=1,max(0,n))
        endif
      else if (trim(engine)=='binary') then
        if (trim(layout)=='array') then
          read(10,iostat=io,iomsg=message) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(10,iostat=io,iomsg=message) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(10,iostat=io,iomsg=message) n,(z(i),i=1,max(0,n))
        endif
      endif
    else if (trim(source)=='scalar') then
      if (trim(engine)=='list') then
        if (trim(layout)=='array') then
          read(raw,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(raw,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(raw,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) n,(z(i),i=1,max(0,n))
        endif
      else if (trim(engine)=='formatted') then
        if (trim(layout)=='array') then
          read(raw,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(raw,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(raw,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) n,(z(i),i=1,max(0,n))
        endif
      endif
    else if (trim(source)=='array') then
      if (trim(engine)=='list') then
        if (trim(layout)=='array') then
          read(records,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(records,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(records,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) n,(z(i),i=1,max(0,n))
        endif
      else if (trim(engine)=='formatted') then
        if (trim(layout)=='array') then
          read(records,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(records,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(records,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) n,(z(i),i=1,max(0,n))
        endif
      endif
    endif
    print '(A,1X,A)', 'first_condition',trim(condition(io))
    print '(A,1X,I0)', 'first_iostat',io
    print '(A,1X,A)', 'first_message','hex:'//hex(trim(message))
    if (io==0) then
      if (trim(layout)=='mixed') then
        print '(A,1X,I0)', 'value_1',iv
        call emit4(2,z(1))
        print '(A,1X,Z16.16)', 'value_3',transfer(rv,0_int64)
        print '(A,1X,A)', 'value_4','hex:'//hex(cv)
        call emit4(5,z(2))
      else if (trim(layout)=='dependent') then
        print '(A,1X,I0)', 'value_1',n
        do i=1,max(0,n)
          call emit4(i+1,z(i))
        enddo
      else
        do i=1,count
          call emit4(i,z(i))
        enddo
      endif
    endif
    if (trim(source)=='external') then
      if (trim(post)=='rewind') rewind(10)
      if (trim(post)=='backspace') backspace(10)
      if (io==0.or.trim(post)=='rewind') then
        message=''
        if (trim(engine)=='binary') then
          read(10,iostat=io,iomsg=message) tail
          if (io==0) print '(A,1X,I0)', 'next_integer',tail
        else
          read(10,'(A6)',iostat=io,iomsg=message) following
          if (io==0) print '(A,1X,A)', 'next_hex','hex:'//hex(following)
        endif
        print '(A,1X,A)', 'next_condition',trim(condition(io))
        print '(A,1X,I0)', 'next_iostat',io
        print '(A,1X,A)', 'next_message','hex:'//hex(trim(message))
      endif
      close(10)
    else
      message=''
      if (trim(source)=='scalar') then
        read(raw,'(A6)',iostat=io,iomsg=message) following
      else
        read(records,'(A6)',iostat=io,iomsg=message) following
      endif
      print '(A,1X,A)', 'next_condition',trim(condition(io))
      print '(A,1X,I0)', 'next_iostat',io
      print '(A,1X,A)', 'next_message','hex:'//hex(trim(message))
      if (io==0) print '(A,1X,A)', 'next_hex','hex:'//hex(following)
    endif
  end subroutine
  subroutine emit4(index,z)
    integer,intent(in) :: index
    complex(4),intent(in) :: z
    integer(int32) :: bits(2)
    character(32) :: key
    bits=transfer(z,bits)
    write(key,'(A,I0)') 'value_',index
    print '(A,1X,Z8.8,A,Z8.8)',trim(key),bits(1),':',bits(2)
  end subroutine
  subroutine run8()
    complex(8) :: z(16)
    integer(int64) :: bits(2)
    integer :: iv,n,i,io,tail,bytes
    real(8) :: rv
    character(6) :: cv,following
    character(512) :: message
    character(:),allocatable :: raw,records(:)
    z=cmplx(99.0_8,-99.0_8,8)
    iv=9; n=2; rv=98.0_8; cv='INIT  '
    if (trim(engine)=='write') then
      open(11,file=trim(path),status='old',action='read')
      do i=1,count
        read(11,'(Z16)') bits(1)
        read(11,'(Z16)') bits(2)
        z(i)=transfer(bits,z(i))
      enddo
      close(11)
      open(10,file=trim(path)//'.bin',status='replace',form='unformatted')
      if (trim(layout)=='mixed') then
        write(10) iv,z(1),rv,cv,z(2)
      else if (trim(layout)=='dependent') then
        write(10) n,(z(i),i=1,n)
      else
        write(10) (z(i),i=1,count)
      endif
      write(10) 4242
      close(10)
      print '(A,1X,I0)', 'written',count
      return
    endif
    if (trim(source)=='external') then
      if (trim(engine)=='binary') then
        open(10,file=trim(path),status='old',form='unformatted',action='read')
      else
        open(10,file=trim(path),status='old',action='read', &
             decimal=trim(decimal),blank=trim(blank),pad=trim(pad),round=trim(rounding))
      endif
    else
      inquire(file=trim(path),size=bytes)
      allocate(character(bytes)::raw)
      open(11,file=trim(path),status='old',access='stream',form='unformatted')
      if (bytes>0) read(11) raw
      close(11)
      allocate(character(record_length)::records(record_count))
      open(11,file=trim(path),status='old',access='stream',form='unformatted')
      if (bytes>0) read(11) records
      close(11)
      if (trim(source)=='array') then
        open(11,file='prepared-records.bin',status='replace',access='stream',form='unformatted')
        write(11) records
        close(11)
      endif
    endif
    message=''
    if (trim(source)=='external') then
      if (trim(engine)=='list') then
        if (trim(layout)=='array') then
          read(10,*,iostat=io,iomsg=message) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(10,*,iostat=io,iomsg=message) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(10,*,iostat=io,iomsg=message) n,(z(i),i=1,max(0,n))
        endif
      else if (trim(engine)=='formatted') then
        if (trim(layout)=='array') then
          read(10,fmt=trim(format),iostat=io,iomsg=message) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(10,fmt=trim(format),iostat=io,iomsg=message) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(10,fmt=trim(format),iostat=io,iomsg=message) n,(z(i),i=1,max(0,n))
        endif
      else if (trim(engine)=='binary') then
        if (trim(layout)=='array') then
          read(10,iostat=io,iomsg=message) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(10,iostat=io,iomsg=message) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(10,iostat=io,iomsg=message) n,(z(i),i=1,max(0,n))
        endif
      endif
    else if (trim(source)=='scalar') then
      if (trim(engine)=='list') then
        if (trim(layout)=='array') then
          read(raw,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(raw,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(raw,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) n,(z(i),i=1,max(0,n))
        endif
      else if (trim(engine)=='formatted') then
        if (trim(layout)=='array') then
          read(raw,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(raw,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(raw,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) n,(z(i),i=1,max(0,n))
        endif
      endif
    else if (trim(source)=='array') then
      if (trim(engine)=='list') then
        if (trim(layout)=='array') then
          read(records,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(records,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(records,*,iostat=io,iomsg=message,decimal=trim(decimal),round=trim(rounding)) n,(z(i),i=1,max(0,n))
        endif
      else if (trim(engine)=='formatted') then
        if (trim(layout)=='array') then
          read(records,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) (z(i),i=1,count)
        else if (trim(layout)=='mixed') then
          read(records,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) iv,z(1),rv,cv,z(2)
        else if (trim(layout)=='dependent') then
          read(records,fmt=trim(format),iostat=io,iomsg=message,decimal=trim(decimal),blank=trim(blank), &
             pad=trim(pad),round=trim(rounding)) n,(z(i),i=1,max(0,n))
        endif
      endif
    endif
    print '(A,1X,A)', 'first_condition',trim(condition(io))
    print '(A,1X,I0)', 'first_iostat',io
    print '(A,1X,A)', 'first_message','hex:'//hex(trim(message))
    if (io==0) then
      if (trim(layout)=='mixed') then
        print '(A,1X,I0)', 'value_1',iv
        call emit8(2,z(1))
        print '(A,1X,Z16.16)', 'value_3',transfer(rv,0_int64)
        print '(A,1X,A)', 'value_4','hex:'//hex(cv)
        call emit8(5,z(2))
      else if (trim(layout)=='dependent') then
        print '(A,1X,I0)', 'value_1',n
        do i=1,max(0,n)
          call emit8(i+1,z(i))
        enddo
      else
        do i=1,count
          call emit8(i,z(i))
        enddo
      endif
    endif
    if (trim(source)=='external') then
      if (trim(post)=='rewind') rewind(10)
      if (trim(post)=='backspace') backspace(10)
      if (io==0.or.trim(post)=='rewind') then
        message=''
        if (trim(engine)=='binary') then
          read(10,iostat=io,iomsg=message) tail
          if (io==0) print '(A,1X,I0)', 'next_integer',tail
        else
          read(10,'(A6)',iostat=io,iomsg=message) following
          if (io==0) print '(A,1X,A)', 'next_hex','hex:'//hex(following)
        endif
        print '(A,1X,A)', 'next_condition',trim(condition(io))
        print '(A,1X,I0)', 'next_iostat',io
        print '(A,1X,A)', 'next_message','hex:'//hex(trim(message))
      endif
      close(10)
    else
      message=''
      if (trim(source)=='scalar') then
        read(raw,'(A6)',iostat=io,iomsg=message) following
      else
        read(records,'(A6)',iostat=io,iomsg=message) following
      endif
      print '(A,1X,A)', 'next_condition',trim(condition(io))
      print '(A,1X,I0)', 'next_iostat',io
      print '(A,1X,A)', 'next_message','hex:'//hex(trim(message))
      if (io==0) print '(A,1X,A)', 'next_hex','hex:'//hex(following)
    endif
  end subroutine
  subroutine emit8(index,z)
    integer,intent(in) :: index
    complex(8),intent(in) :: z
    integer(int64) :: bits(2)
    character(32) :: key
    bits=transfer(z,bits)
    write(key,'(A,I0)') 'value_',index
    print '(A,1X,Z16.16,A,Z16.16)',trim(key),bits(1),':',bits(2)
  end subroutine
end program
